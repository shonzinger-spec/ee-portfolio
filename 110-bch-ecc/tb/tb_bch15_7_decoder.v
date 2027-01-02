`timescale 1ns/1ps
module tb_bch15_7_decoder;
  reg [14:0] received;
  wire [14:0] corrected;
  wire [3:0] s1,s2,s3,s4;
  wire [1:0] count;
  wire fail;
  integer msg,a,b,checks;
  reg [14:0] expected;
  reg [6:0] message;
  wire [14:0] encoded;
  reg [14:0] book [0:127];
  reg [15:0] word;
  reg [14:0] near, nearest [0:32767];
  integer near_distance [0:32767];
  reg [3:0] power [0:14];
  reg [3:0] t1,t2,t3,t4;
  integer best,distance,k,detected,i3,j3,k3,wrong3,all3;
  bch15_7_decoder dut(received,corrected,s1,s2,s3,s4,count,fail);
  bch15_7_encoder enc(message,encoded);

  function [14:0] encode;
    input [6:0] data;
    reg [14:0] work;
    integer k;
    begin
      work={data,8'b0};
      for(k=14;k>=8;k=k-1) if(work[k]) work=work^(15'h1D1 << (k-8));
      encode={data,work[7:0]};
    end
  endfunction

  task check_word;
    input [14:0] word_in;
    input [14:0] word_expected;
    input [1:0] expected_count;
    begin
      received=word_in; #1;
      if(fail || corrected!==word_expected || count!==expected_count) begin
        $display("FAIL rx=%h got=%h expected=%h count=%0d fail=%b synd=%h%h%h%h",word_in,corrected,word_expected,count,fail,s1,s2,s3,s4);
        $fatal(1);
      end
      checks=checks+1;
    end
  endtask

  initial begin
    checks=0; received=0; message=0; #1;
    // Every possible 7-bit message with no channel errors.
    for(msg=0;msg<128;msg=msg+1) begin
      expected=encode(msg[6:0]);check_word(expected,expected,0);
    end
    // Every single-bit position and every double-bit pair on a nonzero codeword.
    expected=encode(7'h53);
    for(a=0;a<15;a=a+1) check_word(expected^(15'h1<<a),expected,1);
    for(a=0;a<15;a=a+1) for(b=a+1;b<15;b=b+1)
      check_word(expected^(15'h1<<a)^(15'h1<<b),expected,2);
    // The encoder in rtl against the polynomial division above.
    for(msg=0;msg<128;msg=msg+1) begin
      message=msg[6:0]; #1; book[msg]=encode(msg[6:0]);
      if(encoded!==book[msg]) begin $display("FAIL encoder message=%h got=%h expected=%h",message,encoded,book[msg]);$fatal(1); end
    end
    // Powers of alpha in GF(16), written out.
    {power[0],power[1],power[2],power[3],power[4],power[5],power[6],power[7]}=32'h1248_36CB;
    {power[8],power[9],power[10],power[11],power[12],power[13],power[14]}=28'h5A7_EFD9;
    // List the words within two errors of each codeword. No word may be listed for two codewords.
    for(k=0;k<32768;k=k+1) near_distance[k]=3;
    for(msg=0;msg<128;msg=msg+1) for(a=0;a<16;a=a+1) for(b=a;b<16;b=b+1) if(a==15 || b!=a) begin
      // a or b equal to 15 stands for no error.
      near=book[msg]^(15'h1<<a)^(15'h1<<b); distance=(a<15)+(b<15);
      if(a==15) near=book[msg];
      if(near_distance[near]!=3) begin $display("FAIL two codewords near %h",near);$fatal(1); end
      near_distance[near]=distance; nearest[near]=book[msg];
    end
    // Every word that can be received: the nearest codeword decides what is right.
    detected=0;
    for(word=0;word<32768;word=word+1) begin
      received=word[14:0]; #1;
      best=near_distance[received]; expected=nearest[received]; t1=0;t2=0;t3=0;t4=0;
      for(k=0;k<15;k=k+1) if(word[k]) begin
        t1=t1^power[k];t2=t2^power[(2*k)%15];t3=t3^power[(3*k)%15];t4=t4^power[(4*k)%15];
      end
      if({s1,s2,s3,s4}!=={t1,t2,t3,t4}) begin $display("FAIL syndromes rx=%h",received);$fatal(1); end
      if(best<=2 ? (fail||corrected!==expected||count!==best[1:0]) : (!fail||corrected!==received||count!==0)) begin
        $display("FAIL rx=%h distance=%0d got=%h expected=%h count=%0d fail=%b",received,best,corrected,expected,count,fail);$fatal(1);
      end
      if(fail) detected=detected+1;
    end
    // Three errors are more than this code can repair. Count how often it is fooled.
    wrong3=0; all3=0;
    for(i3=0;i3<15;i3=i3+1) for(j3=i3+1;j3<15;j3=j3+1) for(k3=j3+1;k3<15;k3=k3+1) begin
      received=book[7'h53]^(15'h1<<i3)^(15'h1<<j3)^(15'h1<<k3); #1;
      all3=all3+1; if(!fail) wrong3=wrong3+1;
    end
    $display("all 32768 received words checked: %0d repaired or clean, %0d reported as beyond repair",32768-detected,detected);
    $display("three errors: %0d of %0d patterns pass as a wrong message",wrong3,all3);
    if(detected!=17280||wrong3!=180||all3!=455) begin $display("FAIL unexpected totals");$fatal(1); end
    $display("PASS: %0d BCH(15,7) vectors, the encoder, and every received word",checks);$finish;
  end
endmodule
