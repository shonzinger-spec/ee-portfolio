`timescale 1ns/1ps
module tb_bch15_7_decoder;
  reg [14:0] received;
  wire [14:0] corrected;
  wire [3:0] s1,s2,s3,s4;
  wire [1:0] count;
  wire fail;
  integer msg,a,b,checks;
  reg [14:0] expected;
  bch15_7_decoder dut(received,corrected,s1,s2,s3,s4,count,fail);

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
    checks=0; received=0; #1;
    // Every possible 7-bit message with no channel errors.
    for(msg=0;msg<128;msg=msg+1) begin
      expected=encode(msg[6:0]);check_word(expected,expected,0);
    end
    // Every single-bit position and every double-bit pair on a nonzero codeword.
    expected=encode(7'h53);
    for(a=0;a<15;a=a+1) check_word(expected^(15'h1<<a),expected,1);
    for(a=0;a<15;a=a+1) for(b=a+1;b<15;b=b+1)
      check_word(expected^(15'h1<<a)^(15'h1<<b),expected,2);
    $display("PASS: %0d BCH(15,7) vectors",checks);$finish;
  end
endmodule
